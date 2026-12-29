import { createBrowserRouter } from 'react-router'
import { Admin } from './pages/Admin'
import { AdminProviders } from './pages/AdminProviders'
import { AdminSettings } from './pages/AdminSettings'
import { AIAnswers } from './pages/AIAnswers'
import { Communities } from './pages/Communities'
import { Community } from './pages/Community'
import { ErrorPage, NotFound } from './pages/ErrorPage'
import { Home } from './pages/Home'
import { Item } from './pages/Item'
import { EditItem, NewItem } from './pages/ItemForm'
import { Join } from './pages/Join'
import { Layout, MembersOnly } from './pages/Layout'
import { Loan } from './pages/Loan'
import { Loans } from './pages/Loans'
import { MyThings } from './pages/MyThings'
import { NewCommunity } from './pages/NewCommunity'
import { Notifications } from './pages/Notifications'
import { People } from './pages/People'
import { Privacy } from './pages/Privacy'
import { Request } from './pages/Request'
import { NewRequest, Requests } from './pages/Requests'
import { Settings } from './pages/Settings'
import { Terms } from './pages/Terms'
import { Things } from './pages/Things'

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
          { index: true, element: <Home /> },
          { path: 'join/:token', element: <Join /> },
          { path: 'privacy', element: <Privacy /> },
          { path: 'terms', element: <Terms /> },
          {
            element: <MembersOnly />,
            children: [
              { path: 'communities', element: <Communities /> },
              { path: 'new', element: <NewCommunity /> },
              {
                path: 'c/:slug',
                element: <Community />,
                children: [
                  { index: true, element: <Things /> },
                  { path: 'requests', element: <Requests /> },
                  { path: 'requests/new', element: <NewRequest /> },
                  { path: 'people', element: <People /> },
                ],
              },
              { path: 'items', element: <MyThings /> },
              { path: 'items/new', element: <NewItem /> },
              { path: 'items/:id', element: <Item /> },
              { path: 'items/:id/edit', element: <EditItem /> },
              { path: 'requests/:id', element: <Request /> },
              { path: 'loans', element: <Loans /> },
              { path: 'loans/:id', element: <Loan /> },
              { path: 'notifications', element: <Notifications /> },
              { path: 'settings', element: <Settings /> },
              {
                path: 'admin',
                element: <Admin />,
                children: [
                  { index: true, element: <AdminSettings /> },
                  { path: 'sign-in', element: <AdminProviders /> },
                  { path: 'ai', element: <AIAnswers /> },
                ],
              },
              { path: '*', element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
])
