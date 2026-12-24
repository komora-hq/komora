import { createBrowserRouter } from 'react-router'
import { ErrorPage, NotFound } from './pages/ErrorPage'
import { Home } from './pages/Home'
import { Join } from './pages/Join'
import { Layout, MembersOnly } from './pages/Layout'
import { NewCommunity } from './pages/NewCommunity'
import { Community } from './pages/Community'

export const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: (
      <main className="p-8">
        <ErrorPage />
      </main>
    ),
    children: [
      {
        errorElement: <ErrorPage />,
        children: [
          { path: 'join/:token', element: <Join /> },
          {
            element: <MembersOnly />,
            children: [
              { index: true, element: <Home /> },
              { path: 'new', element: <NewCommunity /> },
              { path: 'c/:slug', element: <Community /> },
              { path: '*', element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
])
